# Phase28I Routed Wire Minimum Reconfirmation

Goal ACTIVE, existing report R16-E601-1/R16-E602-1, not a new safety approval.
Reconfirmed while independently reading current actual API CAD source. No
engineering producer or evidence-gate repair has been made in this checkpoint.

## Actual Source Evidence

scratch/report-power-domain-source-cohort-20261020/api/test_actual_site_bounded_layou3/source-input.json
has16distinct circuits whose wire_size_mm2=1.5 but their own
source_ref.calculation_source_ref.minimum_wire_size_mm2=2.5:
C-04..C-09 receptacle, C-12..C-20 air_conditioner, C-21 pump.
This proves a source-internal contradiction, not an independently established
statutory conductor minimum. The declared selected profile remains authoritative.
CAD/PDF agreement with the same wrong source cannot prove engineering correctness.

## Engine / Schema Dependency Map

1. calculators/orchestrator._calc_electrical initially resolves a profile-owned
   minimum with resolve_minimum_branch_conductor_size and retains both wire_mm2
   and minimum_wire_size_mm2 in the calculated circuit and source_ref.
2. mep_geometry_enrichment.enrich_mep_calculations_with_geometry lines92-99 calls
   resolve_route_wire_sizing with requested_wire_size_mm2=None for derived or
   calculated wire, dropping that known minimum. wire_sizer correctly interprets
   this argument as its lower bound and may select1.5 based on current/drop alone.
   Enrichment replaces the conductor/PE/conduit while retaining the old minimum.
3. calculators/electrical_document.resolve_electrical_document_source does not
   reject this selected-wire/declaration conflict. Existing negative control proves
   the evidence gate accepts a deliberately subminimum real calculation copy.
4. generators/electrical_models._circuit_from_raw and mep_dxf_mapper project the
   resulting circuit into DEVICE XDATA, SLD and schedules. Do not patch renderers
   to overwrite1.5 with2.5; that hides the inconsistent source/calculation.
5. A second path in orchestrator._calc_electrical route sizing passes None for
   explicit-but-derived/calculated conductor inputs, and may drop the same profile
   minimum. Add separate direct-calculation RED before changing that path; do not
   mistake a code-read suspicion for completed runtime proof.

## Genuine Current RED

Existing unmodified real-calculator tests rerun against the current source:
scratch/report-wire-minimum-reconfirmed-red-20261020.log/xml:
4FAIL1.87s, exit1,0errors/skips. Three load-type tests prove raw calculated
wire>=minimum then geometry enrichment violates that same minimum. Fourth
expects ElectricalCalculationEvidenceError for deliberately subminimum actual
calculation output; it does not raise. No mocks/replaced core calculations.
This reconfirms prior report RED; do not present it as newly written coverage.

Command: Python -X utf8 -m pytest
src/backend/tests/calculators/test_phase28i_report_source_regressions.py::test_r16_e601_e602_routed_wire_retains_profile_lower_bound
src/backend/tests/calculators/test_phase28i_report_source_regressions.py::test_r16_e601_evidence_gate_rejects_wire_below_declared_minimum
-q --tb=long --junitxml=scratch/report-wire-minimum-reconfirmed-red-20261020.xml
PYTHONPATH=src/backend;src, SCAFFOLD_SKIP_DB_SEED=1. Pure real-engine execution,
not current DB/cloud/native proof. Full traceback retained, not suppressed.

## Required Repair And Acceptance

- W1 preserve the selected profile lower bound on all automatic routed resizing,
  not the old arbitrary conductor size; stale oversized derived wire must still
  legitimately recompute. User/engineer-provided sizes remain unmodified and
  independently fail validation when incompatible; never silently upgrade a lock.
- W2 validate finite positive supported minima, top-level/source_ref/profile
  consistency and selected wire>=declared minimum at the engineering evidence
  boundary. Missing declaration stays explicit gap, never fabricated compliance.
- W3 real-engine RED/PASS across load classes, profile variants, phases, short/
  long routes, derived/calculated/profile_default, protected user sizes and
  invalid/missing source. Existing4RED plus direct-path RED must pass after fix.
- W4 actual fresh Run/DB/API files, not edits to an old snapshot: wire/PE/conduit/
  voltage drop all recalculate together; CAD/PDF/XLSX/BOQ match new engine source.
- W5 retain full CAD source/scale/readability/Ref80 and local/native/exact-SHA
  CI/Cloud/live gates. Freeze and rerun after any engineering repair. Do not
  deploy the current locally generated package as professionally verified.

The measurement/domain source cohort can pass its narrow tests while this
engineering requirement remains RED. Both statuses must appear in the Goal,
review packet and Obsidian checkpoint. No overall PASS until resolved.

## Additional Prospective RED / Concrete Repair Recipe

New direct-path/boundary/evidence suite corrected to a complete recorded-house
runtime input:84FAIL2.41s,0errors/skips, before production edits.72cases prove
the second direct-calculation path loses selected2.5/4mm2 minima across three
load classes, three derived provenance statuses,1P/3P and2/60m routes. Twelve
boundary/manifest/unknown-source predicates fail independently. First attempt
used an invalid empty-room/zero-occupant full-house input and wrong profile key:
72FAIL12ERROR, instrumentation only, not product RED; retain both raw logs.

Use a small calculator-owned declared-minimum resolver: reconcile top-level,
source_ref and explicitly selected profile values; finite positive supported
values only, conflicts reject, no declaration/profile means None/needs_data.
Pass the resolved minimum into the existing derived-route lower-bound argument;
retain user/unknown-provenance conductor sizes and reject subminimum selections
without rewriting them. Direct orchestrator already owns its profile minimum:
pass it for every automatic route recalculation, not None for stale derived input.
Document evidence validates the same source declarations before projection,
records minimum/gap in branch inputs/rows and independently checks minimum in
manifest oracle. No renderer-side numerical patch or fixed2.5mm2 case branch.

## First Executed Repair / Current Scope

Latest user instruction: CAD and its underlying calculations first. Business
PDF/Excel/BOQ redesign/example selection is DEFERRED_USER_DISCUSSION. Shared
electrical_document calculation evidence remains in scope because CAD consumes
the same source, not because document layout is being redesigned.

Implemented four-source root fix described above. Existing4RED + new84 checks
first88PASS2.40s. Additional invalid-string error-context2RED and manifest
minimum-lowered/omitted2RED1PASS preceded their separate guard improvements.
Current focused92PASS3.40s,0errors/skips. Manifest verifier independently compares
recorded minimum against source_refs so lowering/removing a declaration together
with the conductor cannot pass merely by recalculating its content hash.

Exploratory broader run report-wire-broad-first-20261020:535PASS12FAIL6ERROR
956.30s. Includes legacy injected controls, not blanket no-mock acceptance.
Six PDF setup errors are database connection refusal, not engineering RED and
not proof Neon/Supabase is down. Do not fix PDF layout in this CAD round.
Twelve CAD/quality failures remain blockers pending causal comparison/repair:
one objective raster-oracle key-set disagreement, one sanitary joint-planning
failure, four invalid-viewport zero-division negative controls, six RCP leader
intersection predicates. Do not relabel these pre-existing or weaken assertions
without proving cause/contract. Exact pre-wire versions of all four changed
production modules ARE available in measurement-before-helper-20261020 and
match previous1044source manifest hashes; controlled before/after can therefore
use byte-exact old modules with all other current inputs/source held identical.

Fresh full source cohort report-wire-minimum-source-cohort-20261020 is IN
PROGRESS,1045files,manifest856f7e60df934f5c12138185ec315af41a390f9787b6fccd48592acba472900f.
Includes focused wire and compatibility modules, previous source/architecture/
annotation/actual API/original scenarios and real persisted wire-minimum API.
No source/engineering/Goal PASS until terminal results and actual-file readback.
No push/deploy/Actions upload. Native/Ref80/exact-SHA CI/cloud/live remain OPEN.

## Terminal Wire / Actual-CAD Checkpoint

The cohort above has now finished, source1045files verified unchanged.
wire_unit361PASS1FAIL; unit202PASS; architecture193PASS; annotation294PASS;
actualAPI10PASS; original11PASS2FAIL; compatibility97PASS2FAIL. Total1168PASS
5FAIL,0errors/skips, overall exit1. Failures were retained, not suppressed.
The wire-unit failure is the incomplete-panel document-oracle key-set mismatch;
it is not a failing wire predicate and is not thereby resolved or excused.

Independent scratch/report-wire-minimum-verified-final-20261020/receipt.json
reopens3actual downloaded ZIPs:21/12/21branches,10overview sheets/10RCP
dimensions. Source declared minima/evidence/topology/actual CAD glyph wire,
PE/conduit/drop and physical scale checks pass;23owned projects absent.
Actual previous3wrong-wire ZIPs reject on the engineering defect. First audit
attempt hit a missing new evidence field in an old ZIP before that defect;
fixed reader ordering checks all source minima before all manifest fields.
No weaker assertion, source-package edit or accepted missing field introduced.

W1-W4 locally proven only for these checked paths; W5/overall release FAIL.
CAD all-sheet table-cell/Ref80/native/exact-SHA CI/cloud/live, C1-C5 regression
triage, original site/program/protected-room failures and historical sanitary
hash remain OPEN. Business-document redesign is DEFERRED_USER_DISCUSSION.
