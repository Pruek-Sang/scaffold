# Phase28I Static Power Failure Feedback

## Executed Bounded Repair / Current Result

This section supersedes the historical no-repair and no-demonstrated-relayout
statements below, only for this dependency and tested sources. Goal ACTIVE.

Production change: generators/orthogonal_annotation_route.py,
route_orthogonal_annotations completed-static no-options branch. It now raises
the existing AnnotationJointPlanningExceeded with the actual source_id,
attempts_used=0 and empty conflicts. Existing outer bounded reflow consumes
that feedback; no catch-all ValueError retry, cap reset or new search budget.
Invalid geometry and inconclusive search still raise their original errors.
No producer geometry/scale/text/device/calculator/conductor change. Original
3.8Mstates/64seconds/24plans and source-owned4mm landing are unchanged.

|Requirement|Actual verification|Current bounded status|
|---|---|---|
|SF1 capture/provenance|Unpatched20actual requests and RED receipt preserved byte-for-byte|Proven input capture, not current product output|
|SF2 source-owned feedback|Before1FAIL4PASS3.27s -> after5PASS2.28s; actual pytest exits1->0|Repaired at router boundary|
|SF3 guards/invariants|Same invalid geometry/exhausted-sheet and independent actual-ink controls pass;8replay producers differ only in router|Router controls pass; independent caller/path-budget fatal guards remain OPEN|
|SF4 complete caller/relayout|Same exact source7b7943d9... now complete ZIP/truthPASS146.625s,6actual power sheets with zero selected critical defects|A legal full relayout demonstrated for this source, not every variation|
|SF5 amended scope|Retained289annotation controls and fresh no-mock API3PASS; no native/Cloud/full-Goal waiver|Bounded local repair only|

Fresh actual API3PASS372.12s,0errors/skips; retained unit289PASS40.12s.
API cases are brief-default-one-floor, report-two-floor, canonical-basic.
Each uses real Brief/spec/DB/run/Generate/Download without core replacement;
actual downloaded bytes equal persisted export content.20power sheets total
(6/8/6) retain source identity/counts/full names/targets/detail links, measured
1:100overview and1:50detail scale/title/5mbar. The selected independent/source
and detailed ink checks report no critical failure. Not full engineering safety,
physical wiring or native Ref80 approval; original25row quality gate retained.

Independent repeat-reader/cleanup/source audit exits0:
scratch/report-power-static-feedback-api-20261019/repair-receipt.json,
SHA97eb3f12fdbf1d2c570ebfe4227fc02ed092550c8d1605b626684fb3e984a13c.
It reopens all4real ZIPs (frozen replay plus3API), independently rechecks source
inventory/coordinates/scale and selected drafting metrics, detects4corruptions
of isolated real-file copies, and verifies all3exact-owned projects absent.
The test freeze has1016unchanged files, SHAaed1878c770480cdc289ae98fcd39e6a2fe2e6df26151203e5283227bda18a47.
RED->GREEN frozen-source differences are router plus AGENTS approval docs only;
dependencies and HEAD unchanged. Replay producer differences: router only,
SHA3c5a5df4... -> ee7c0b9857051c1b5c9c2470108f4adb7596ac355b0b075b94fd11839b298e83.
Later checkpoint edits to AGENTS are documentation, not a new source-test run.

Commands/actual exits: run_phase28i_static_feedback_red.py --output
scratch/report-power-static-feedback-green-20261019 (0);
probe_current_cad_export.py same frozen source --output
scratch/report-power-static-reflow-replay-20261019 (0);
run_phase28i_sanitary_baseline.py --family power_export --output
scratch/report-power-static-feedback-api-20261019 (0);
audit_phase28i_static_feedback_repair.py --api that directory (0).
Ruff on router/new unit/new scratch auditor exits0. No external reviewer used.

Subsequent historical-Basic check: exact old source32e974bf... now also exports
COMPLETE/truthPASS117.766s with unchanged caps, actual exit0. Independent
audit_phase28i_static_feedback_replay.py reopens its ZIP and6power sheets,
zero selected critical failures, actual exit0. Receipt:
scratch/report-power-static-feedback-old-basic-20261019/readback-receipt.json.
The original failed receipt/trace is preserved; only router differs among its
8recorded producers. This supersedes the current-failure wording for that
sample, NOT a proof of exclusive timeout cause or repeat-run performance
stability. No core observation/replacement flags used in this replay.

Still OPEN: exact fixed-ink owner, historical timeout cause/repeat-run stability,
historical sanitary mismatch causation, all remaining report issues, full local
regression, current native/Ref80/business documents and exact-SHA CI/Cloud/live.
No push/deploy/Actions/GCS upload. Human actual CAD editing remains DEFERRED.

## Approved Implementation Amendment

Direct user answer2026-10-19: repair blockers after their own RCA/real RED and
then execute downstream checks. The earlier full36baseline-before-any-repair
lock is superseded; full Goal/release/regression/native/live scope is unchanged.
SF5's initial no-production-repair boundary is now amended for this identified
dependency only; earlier unrun/not-authorized statements describe history.
Implement source-owned completed-static failure feedback through the existing
typed joint exception/reflow path. Validation and inconclusive budgets must
still propagate fatally. Do not drop fixed ink or shorten4mm landings; use
existing measured reflow with all source positions/text/clearance/caps unchanged.
New focused RED is executed1FAIL4PASS before this change. Re-run it, retained
annotation controls and actual same-source full export before claiming repair.

## Task Identity / Context Receipt

Artesia self-inspection,2026-10-19, canonical dirty worktree
D:/Linux_Work/SCAFFOLD_canvas_detail. Previous turn PROGRESS: actual2API PASS/
1FAIL, new downloaded-file checks, original failed runs and updated Goal/vault.
Goal ACTIVE. No external reviewer/subagent or production repair authorized by
this checkpoint; full36baseline gate remains incomplete.

Read current AGENTS and Goal attachment; active SPEC/CONTEXT/28I-PLAN,
root-cause/source-RCA/coverage and PHASE28I_POWER_EXPORT_RED_20261019.md,
CAD_DOCUMENT_SKILL_ROUTING and graph/acceptance/receipt contracts from the
preceding current context. Current root CodeGraph routes to
route_orthogonal_annotations and AnnotationJointPlanningExceeded; exact source
reads confirm plain ValueError for empty static plan_options and the caller's
typed-only reflow catch. Graph results are navigation, not runtime proof.

## Acceptance Contract

|ID|Level|Requirement|Current evidence|
|---|---|---|---|
|SF1|MUST|Capture actual failing request/options/obstacles from unchanged complete frozen export without wrapping/replacing core functions|New diagnostic flag to execute|
|SF2|MUST|A valid completed static-layout failure has source-owned typed feedback consumable by existing reflow, not an indistinguishable arbitrary ValueError|RCA below; actual focused RED to write after capture|
|SF3|MUST|Invalid geometry and exhausted path/sheet budgets remain fatal; no catch-all retries, reset caps, source movement, font shrink or missing IDs|Required separate real-input controls|
|SF4|MUST|A captured working request still routes to its real source and landing with source immutability|Required positive control, not assumed|
|SF5|NON_GOAL|No claim another legal full-sheet layout exists, no production repair, no native/Cloud/full baseline PASS|Retained|

## RCA Before New Tests

Actual no-mock canonical-basic API source is
scratch/report-power-export-summary-proof-20261019/api/test_phase28i_report_actual_co2/source-input.json,
SHA7b7943d91a57424da4ed977e617a413facf6eb1854b0f2b6a9ddda16521d8c5f.
Its API error is E-201-Z05,R-C-07-5,has no clear static leader path.
orthogonal_annotation_route.route_orthogonal_annotations raises plain ValueError
when its real static options are empty; discipline_dxf_package.
_draw_rcp_room_paper_callouts catches only AnnotationJointPlanningExceeded for
the existing2+6+8+8layout allocations, and otherwise discards partial ink/rethrows.
The missing feedback path is confirmed, not exclusive infeasibility/RCA proof.
Frozen original Basic separately times out64seconds; neither error is fixed.

Add --capture-failure-context to the existing local diagnostic: serialize only
known geometry/request locals AFTER exception propagation. Refuse all existing
observer/capture flags in this mode; no function replacement and no changed
decision, timing budget or success verdict. Save original full traceback and
nonzero process exit; source and producer immutability checks stay intact.
Only actual captured geometry may feed the focused regression. Do not construct
a dummy obstacle scene or make a passing case artificially RED.

## Executed RED And Independent Audit

Unpatched full frozen replay reproduced the exact E-201-Z05/R-C-07-5 error
twice:85.266s then86.391s,actual exits1/1. Source SHA7b7943d9... unchanged,
8producer hashes unchanged,0core function replacements. First context capture
walked only outer traceback; the fixture importer correctly refused it with
StopIteration. Preserve that incomplete capture as INSTRUMENTATION, not another
engineering failure. Following the real __cause__ chain captures20actual
AnnotationRouteRequest inputs and original full engine traceback.

Portable28,752-byte input fixture, not dummy/stub/cached output:
src/backend/tests/fixtures/phase28i_power_static_feedback_20261019.json,
SHAbce24ad7f776a588f76537998a9a171899500802cb5cb122c047ed9f5f07ecb8.
It preserves the actual failed request and one captured working request with
their original options/obstacles. Full20-request context stays in scratch with
SHA bb95447bfbb7a0fafe4bf757c87417f7ec220165e92a9bdec75e81dfe89de192.

Focused actual-source unit baseline:
scratch/report-power-static-feedback-red-20261019/unit.log and unit.xml,
**1FAIL4PASS3.27s,0errors/skips,actual exit1**. This is before production repair.
The failure is the expected typed source-owned feedback absent at
orthogonal_annotation_route.py:709; current ValueError cannot enter reflow.
Four controls prove: captured working request routes with independent Shapely
closed rectangle/circle clearances; actual blocked landing diagnosis; invalid
nonfinite geometry stays fatal; exhausted sheet budget stays fatal without a
clock/router mock. These controls do not prove full-sheet feasibility or the
unexecuted path-budget/caller/native/Cloud boundaries.

Actual paper geometry independently measured: source anchor
(255.25,261.02190476190475)mm and landing(266,256.90296725784447)mm are clear of
all72recorded rectangles/19circles at the specified1mm detail clearance.
But landing_start(262,256.90296725784447)mm lies INSIDE rectangle
(259.5240160106738,255.00141078179107,262.4759839893262,258.91201785317196).
That same rectangle appears twice in the recorded list; this is one geometric
blocker, not proof of two separate text objects. The compulsory4mm landing leg
intersects it. The exact blocker owner/text is still UNKNOWN: do not guess a
grid letter or dimension value and do not remove either obstacle to pass.

Dependency mapping before implementation: the label-body allocator and its
fixed4mm landing construction in discipline_dxf_package.
_draw_rcp_room_paper_callout_attempt admit this blocked leg; the router correctly
rejects it, then plain ValueError is prefixed/rethrown at4217 and bypasses the
outer typed-only reflow at3748. Fixing routing speed alone cannot make this
specific compulsory leg clear. Required next proof: identify actual fixed ink
owner, make producer landing/label admission or source-owned reflow handle it,
preserving all text/source/clearance/24plan/64s caps. A legal complete relayout
has NOT been demonstrated; no blanket ValueError retry is authorized.

Independent audit actual exit0:
scratch/report-power-static-feedback-red-20261019/receipt.json. Checks all1016
source hashes unchanged during execution, original capture/fixture/trace/provenance,
observed nonzero pytest exit and independent leg/rectangle intersection. Difference
from previous API cohort is AGENTS documentation plus the new unit and JSON
fixture only; all production sources/dependencies/HEAD unchanged. Audit exit0
means evidence integrity, NOT a repaired generator or Goal PASS.

Commands: actual scratch/tooling/phase28i-checks/Scripts/python.exe -X utf8,
canonical worktree:

```powershell
python scratch/probe_current_cad_export.py --source scratch/report-power-export-summary-proof-20261019/api/test_phase28i_report_actual_co2/source-input.json --output scratch/report-power-static-cause-capture-20261019 --capture-failure-context
python scratch/materialize_power_static_feedback_fixture.py --capture scratch/report-power-static-cause-capture-20261019 --output src/backend/tests/fixtures/phase28i_power_static_feedback_20261019.json
python scratch/run_phase28i_static_feedback_red.py --output scratch/report-power-static-feedback-red-20261019
python scratch/audit_phase28i_static_feedback_red.py --base scratch/report-power-static-feedback-red-20261019
```

SF1 actual capture proven. SF2 genuinely RED, not fixed. SF3 partial router
invalid/sheet guards pass; path-budget/caller guard remains independently open.
SF4 positive captured-request control passes, not a full-case/native route.
SF5 retained. Prior API2PASS1FAIL remains separate; no fresh API/native/Cloud
PASS inferred. No production repair/push/deploy/Actions upload.

## Verification / Unverified Items

Earlier unrun wording is superseded by the actual results above. Even correct typed
feedback does not establish a viable relayout or close the full36baseline.
Source correctness, budget, exact scale/Ref80, native and exact-SHA live gates
remain mandatory. No push/deploy/Actions storage used.
