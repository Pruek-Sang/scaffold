# Phase28I Explicit Equipment Ownership RCA - 2026-10-24

Goal ACTIVE. Artesia self-review;canonical SCAFFOLD_canvas_detail worktree.
Acceptance remains full original Phase28I CAD/source/scale/readability/regression/
native/CI/Cloud scope. Prior full API cohort2PASS1FAIL331.84s;canonical-basic
fails Run Design with ELECTRICAL_SPATIAL_OWNER_NEEDS_DATA before CAD.

## Current Local Checkpoint

FINAL ACTUAL API COHORT:3PASS520.53s,exit0,0errors/skips. Fresh one-floor default,
report-two-floor and canonical-basic all use same current runtime,real Brief,
revision/Run/DB/Generate/Download,byte equality,truth/Power/RCP saved-ink checks.
Evidence scratch/explicit-owner-three-case-regression-20261024.log/.xml/
-result.json and three owned source/package/readback directories. This supersedes
the pending all3case statement below. No core mocks or fixture-ID substitution.
Broad calculators remain587PASS3FAIL6ERROR;not release/full-suite/native/Cloud PASS.

Resolver implemented in calculators/electrical_ownership.py,shared by HVAC and
Electrical. Frozen electrical policy residential-explicit-load-owner/1 selects
known equipment prefixes and unique exact Room names/type aliases. Explicit
selectors take priority;floor restricts candidates;unknown/ambiguous remain
unresolved. Values/IDs/names/quantity/spec unchanged;owner provenance preliminary.
_calc_electrical now merges ownership provenance with original load source refs.
Own additional provenance RED4FAIL5PASS2.21s preceded source-ref merge repair.

Actual canonical full Brief/revision/Run/Generate/Download now1PASS187.21s,
exit0,2deselected. Proof scratch/explicit-owner-canonical-api-20261024.log/.xml/
-result.json and owned directory:actual package,CAD truth,Power and RCP readbacks.
Independent source read shows actual AC Living->Living Room,AC Bedroom1->Bedroom1,
AC Bedroom2->Bedroom2;each1800W/quantity1/floor1/derived_preliminary ownership.
Fresh all3case regression is still pending;do not substitute older2PASS evidence
for latest-code full cohort.

Selected regression initially56PASS1FAIL2.75s:old test_hvac_results expects
automatic Kitchen AC despite22Oct locked conditioning contract. Source references:
PHASE28I_AC_CONDITIONING_SOURCE_REVIEW_20261022.md AC1/AC4 and root-cause plan
R16-E201-1. Corrected assertion to exact living/bed1/bed2 names and count3,instead
of >=4;no fixture mutation or broadened kitchen eligibility. Existing17policy
controls retained. Cohort74PASS3.79s,exit0. Final ownership-specific10PASS2.12s,
including order/duplicate-name/floor/foreign-selector/hash controls;overlaps74.
Ruff changed source/tests exit0. No native/UI/Cloud/deployment claim.

Broader whole calculators folder:587PASS3FAIL6setupERROR11.52s,exit1;
scratch/explicit-owner-all-calculators-20261024.log/.xml. Failure families:
R16-A201 Utility access through bathroom;R16-A202 Bedroom3/Bathroom2 access
through another bedroom. Six historical source-regression stair fixtures stop
at C-17:ROOM_DEVICE_INVENTORY_NEEDS_DATA before stair assertions. These remain
active failures,not waived or claimed source-equivalent baseline regressions.
Old fixture bytes and assertions unchanged. Original Goal includes layout and
these report issues;no release/full-suite PASS follows from canonical fix.

Unresolved inputs still require owner clarification and may fail existing Run
materialization;not newly claimed structured UI clarification behavior. Remaining
Phase28I native/Ref80/full regression/exact-SHA CI/Cloud/live gates stay OPEN.

## Root And Dependency Map Before Repair

Changed source/test owners:calculators/electrical_ownership.py(new pure resolver),
mep_design_basis.py(frozen policy),calculators/orchestrator.py(shared HVAC/
Electrical ownership/provenance),tests/calculators/test_phase28i_explicit_load_ownership.py
(real-source controls),tests/calculators/test_orchestrator.py(exact locked-policy
expectation). No dependencies/migrations/third-party imports/remote DB changes.
Review verdict:LOCAL_FIX_CHECKED,full Goal/release NOT COMPLETE. Current full
API3PASS and broad calculator failures must both remain in the handoff.

Vault append verified all238162original bytes retained;new240332bytes SHA256
20e7cf8b1b88360ca06b81a407a7768b0a21cbe623fb55fe687dcea34f114ccb.
Canonical graphs/agent BM25 refresh after final docs;not production RAG. New
named-input freeze records post-verification files,not a complete dirty tree
or independent proof of exact Cloud execution. Human/business deferrals retained.

- orchestrator._calc_electrical copies explicit loads and room_id only;named
  equipment has no room_ids and suppresses all derived AC loads by type.
- orchestrator._calc_hvac only recognises explicit Room IDs;named Kitchen AC
  would not enter HVAC source selection even if Electrical alone were fixed.
- mep_materializer._electrical_owner correctly rejects missing owners. Keep it.
- Canonical user input says AC Living/AC Bedroom1 etc. Resolve only explicit
  room_name or equipment prefix plus exact source Room name,or unique known
  room-type alias. Never infer from equipment ID,room order,proximity or index.
  Explicit Room selectors retain priority;declared floor restricts candidates.
  Ambiguous/unmatched labels stay unresolved and require source clarification.
- Both HVAC and Electrical must use the same pure resolver and frozen versioned
  electrical policy,without changing user load ID/name/W/VA/quantity or spec.
  Derived owner must be marked preliminary with source/Room/policy provenance.

## RED And Acceptance

Actual immutable23Oct API input -> RuntimeHouseSpec -> real calculate_house:
4FAIL4PASS2.91s,exit1,0errors/skips. Genuine missing owner assertions for
AC Living,AC Bedroom1,A/C Bedroom2,Air Conditioner Kitchen. Passing negatives:
ambiguous Bedroom,unmatched label,non-room equipment number and explicit ID
priority. Evidence scratch/explicit-owner-red-20261024.log/.xml.
Tests:tests/calculators/test_phase28i_explicit_load_ownership.py.
Before full API proof,verify deterministic/reordered input,duplicate names,
floor restrictions,foreign ID preservation for downstream rejection and frozen
policy hash sensitivity. Then rerun canonical actual full export,not fixture
Room-ID edits. Human engineering approval/installation claims remain deferred.
